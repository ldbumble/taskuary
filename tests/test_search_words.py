"""THE SEARCH BOX'S FILTER WORDS (the owner, 2026-12-25: "if you search for today, it should say today or open or closed or like email"): is:, from:,
in: and when: narrow what is found (search.read), plain words are never read as them, and the box answers in one read with the people beside it."""
from datetime import datetime, timedelta

import pytest

from taskuary import peoplesearch, search
from taskuary.store import MemoryStore

DAY = lambda n: (datetime.now() - timedelta(days=n)).strftime('%Y-%m-%d') + ' 00:00:01'


@pytest.fixture
def s():
    s = MemoryStore()
    def mail(subject, channel, who, days, tid=None, link=None):
        return s.add_message({'Channel': channel, 'Subject': subject, 'BodyText': 'about the budget', 'ConversationId': f'c:{subject}', 'FromName': who,
                              'FromEmail': f"{who.split()[0].lower()}@northwind.example", 'SentAt': DAY(days), 'SourceLink': link, 'TaskId': tid, 'Status': 'filed',
                              'Direction': 'in', 'ExternalId': f'x:{subject}'})
    task = lambda title, st, began, closed=None: s.create_task({'Title': title, 'Kind': 'general', 'Status': 'open'}, 't')
    s.ids = {}
    for name, st, began, closed in (('Open budget', 'open', 40, None), ('Closed budget', 'done', 40, 0), ('Shut long ago', 'done', 60, 50), ('Never a task', 'dropped', 40, None)):
        tid = s.ids[name] = task(name, st, began)
        s._exec('UPDATE task SET Status=?, CreatedAt=?, UpdatedAt=?, ClosedAt=? WHERE TaskId=?', (st, DAY(began), DAY(began), DAY(closed) if closed is not None else None, tid))
    mail('Budget from Erin', 'email', 'Erin Blake', 0, s.ids['Open budget']); mail('Budget from Ray', 'email', 'Ray Colton', 1, s.ids['Closed budget'])
    mail('Budget on Teams', 'teams', 'Erin Blake', 5); mail('org/app#7 budget page', 'github', 'Erin Blake', 20, link='https://github.example/org/app/pull/7')
    mail('Old budget', 'email', 'Erin Blake', 200)
    return s


def titles(s, q, typ=None): return sorted(h['title'] for h in search.everything(s, q)['hits'] if (h['type'] == typ if typ else h['type'] not in search.PLACE_KINDS))


def test_how_a_task_stands(s):
    assert titles(s, 'is:open') == ['Open budget']
    assert titles(s, 'is:closed') == ['Closed budget', 'Shut long ago']        # ...a dropped one was never a task: neither, found by its words alone
    assert titles(s, 'budget is:closed') == ['Closed budget']
    assert titles(s, 'is:open is:email') == ['Budget from Erin'], 'a kind named beside it: the mail on an open task'


def test_what_kind_with_words_or_without(s):
    assert titles(s, 'is:email') == ['Budget from Erin', 'Budget from Ray', 'Old budget']
    assert titles(s, 'is:email ray') == ['Budget from Ray']
    assert titles(s, 'is:chat is:pr') == ['#7 budget page', 'Budget on Teams'], 'two of one key are either'
    assert titles(s, 'is:task budget') == ['Closed budget', 'Open budget']
    assert {h['type'] for h in search.everything(s, 'is:connection mail')['hits']} == {'connector'}


def test_task_kind_without_search_text(s):
    got = search.box(s, 'is:task')
    assert {h['tid'] for h in got['hits']} == set(s.ids.values())
    assert got['totals']['task'] == len(s.ids)


def test_who_from_and_on_which_channel(s):
    assert titles(s, 'from:"Erin Blake" is:email') == ['Budget from Erin', 'Old budget']
    assert titles(s, 'from:ray') == ['Budget from Ray', 'Closed budget'], 'and the task that holds it'
    assert titles(s, 'in:teams') == ['Budget on Teams']
    assert titles(s, 'from:erin in:teams budget') == ['Budget on Teams']


def test_when(s):
    assert titles(s, 'when:today', 'email') == ['Budget from Erin']; assert titles(s, 'when:yesterday', 'email') == ['Budget from Ray']
    assert titles(s, 'when:week is:chat') == ['Budget on Teams']; assert titles(s, 'when:month is:pr') == ['#7 budget page']
    assert titles(s, 'when:today', 'task') == ['Closed budget', 'Open budget'], 'closed today, and one a mail came in on today'
    assert titles(s, 'is:closed when:today') == ['Closed budget'] == titles(s, search.DONE_TODAY)


def test_plain_words_are_words_and_a_half_typed_filter_is_nothing(s):
    assert search.read('today open email') == ('today open email', {})
    assert search.read('budget is: when:soon is:op from:"') == ('budget', {})
    assert search.read('IS:Open From:"Erin Blake" x') == ('x', {'state': ['open'], 'from': ['erin blake']})
    assert search.everything(s, 'is:')['hits'] == [] and titles(s, 'budget is:') == titles(s, 'budget')
    assert search.read('re:budget 10:30')[0] == 're:budget 10:30'


def test_the_box_answers_with_the_people_beside_it_and_asks_no_directory(s, monkeypatch):
    monkeypatch.setattr(peoplesearch, 'directory', lambda *a: pytest.fail('the box waited on a directory'))
    r = search.box(s, 'erin')
    assert [h['to'] for h in r['hits'] if h['type'] == 'person'] == ['erin@northwind.example'] and r['totals']['person'] == 1
    assert not [h for h in search.box(s, 'erin is:email')['hits'] if h['type'] == 'person']
    assert [h['type'] for h in search.box(s, 'is:person erin')['hits']] == ['person']
    assert not [h for h in search.everything(s, 'erin')['hits'] if h['type'] == 'person'], "an agent's search is its own"


def test_the_words_name_what_is_here(s):
    r = search.suggestable(s)
    assert r['channels'][0] == 'email' and set(r['channels']) == {'email', 'teams', 'github'}
    assert {'name': 'Erin Blake', 'to': 'erin@northwind.example'} in r['people']


def test_more_matches_than_are_drawn_are_counted_and_an_agents_wall_still_holds(s):
    for i in range(12): s.create_task({'Title': f'Shelf {i}', 'Kind': 'general', 'Status': 'open'}, 't')
    r = search.everything(s, 'shelf')
    assert (len(r['hits']), r['totals']['task']) == (search.N_TASKS, 12)
    assert len(search.everything(s, 'shelf is:open')['hits']) == 12, 'asked for by a filter, all of them'


def test_a_setting_whose_name_starts_with_the_word_leads_the_ones_that_only_mention_it():
    ranks = [search._named(h['title'], ['sync']) for h in search._settings(['sync'])]
    assert ranks and ranks == sorted(ranks)
    assert [search._named(t, ['mail']) for t in ('Mail rules', 'AI that sorts your mail', 'Email signature')] == [0, 1, 2]
