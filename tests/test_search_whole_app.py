"""ONE SEARCH FOR THE WHOLE APP (the owner, 2026-12-25: "there's no search on skills ... reports do not have a search ... we gotta make one unified
one, no?"): a skill, a report, a Hub post, his own connection, a page and a document are found from the one box, each with the link that opens it -
and none of them is handed to an agent, whose own search is held to its profile. Invented names."""
import json

import pytest

from taskuary import search, skills
from taskuary.store import SQLiteStore


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv('TASKUARY_HOME', str(tmp_path))
    s = SQLiteStore(str(tmp_path / 't.db'))
    monkeypatch.setattr(skills, 'list_all', lambda: [
        {'slug': 'month-end-close', 'title': 'Month end close', 'description': 'Reconcile the ledger, then post accruals', 'text': 'Check the bank feed first.', 'enabled': True},
        {'slug': 'vendor-reply', 'title': 'Vendor reply', 'description': 'Answer a vendor about a ledger entry', 'text': 'Be brief.', 'enabled': False}])
    s._exec("INSERT INTO lore (LoreId, Topic, Title, Body, Kind, Status, UpdatedAt) VALUES (7,'importers','The bank feed drops transfers','Reconcile against the ledger','gotcha','live','2026-12-01 09:00:00')")
    s._exec("INSERT INTO lore (LoreId, Topic, Title, Body, Kind, Status, UpdatedAt) VALUES (8,'importers','An old ledger note','gone','gotcha','retired','2026-12-01 09:00:00')")
    s._exec("INSERT INTO source (SourceId, Channel, Address, Active, ConfigJson) VALUES (5,'report','x',1,?)", (json.dumps({'type': 'sqlite', 'title': 'Ledger by week'}),))
    s._exec("INSERT INTO connector (ConnectorId, Type, Name, Active) VALUES (9009,'outlook','Northwind ledger mail',1)")
    return s


def links(got, kind=None): return [(h['type'], h['title'], h.get('href')) for h in got['hits'] if kind in (None, h['type'])]


def test_each_kind_is_found_with_the_link_that_opens_it(store):
    got = links(search.box(store, 'ledger'))
    for hit in [('skill', 'Month end close', '#skill=month-end-close'), ('hub', 'The bank feed drops transfers', '#hub&post=7'), ('report', 'Ledger by week', '#report=5'),
                ('connector', 'Northwind ledger mail', '#connector=9009')]: assert hit in got
    assert not [h for h in got if h[1] == 'An old ledger note'], 'a post voted off is not found'
    assert not [h for h in got if h[0] == 'source' and h[1] == 'Ledger by week'], 'the report itself, and not a second time as a source'


def test_report_sources_do_not_use_the_source_limit(store):
    for i in range(8):
        store._exec("INSERT INTO source (SourceId, Channel, Address, Active) VALUES (?,'report',?,1)", (10 + i, f'Ledger report {i}'))
        store._exec("INSERT INTO source (SourceId, Channel, Address, Active) VALUES (?,'email',?,1)", (30 + i, f'ledger-{i}@example.test'))

    mixed = search.box(store, 'ledger')
    sources = links(mixed, 'source')
    assert len(sources) == search.N_SRCS
    assert all(title.endswith('@example.test') for _, title, _ in sources)
    assert mixed['totals']['source'] == 8
    expanded = search.box(store, 'is:source ledger')
    assert len(links(expanded, 'source')) == expanded['totals']['source'] == 8
    assert search.everything(store, 'ledger')['totals']['source'] == 17


def test_a_page_a_section_and_a_document_by_name(store):
    assert ('page', 'Phone & chats', '#settings=phone') in links(search.box(store, 'phone'))
    assert ('page', 'Skills', '#report=skills') in links(search.box(store, 'skills'))
    assert '#settings=config&group=Notifications' in [h[2] for h in links(search.box(store, 'notifications'), 'page')]


def test_every_section_of_settings_is_found_by_its_own_name(store):
    from taskuary import settings_schema
    for g in settings_schema.GROUPS:
        want = settings_schema.href('', g).split('&key=')[0]
        assert want in [h[2] for h in links(search.box(store, g), 'page')], g


def test_a_kind_asked_for_alone_lists_all_of_it(store):
    assert [h[1] for h in links(search.box(store, 'is:skill'))] == ['Month end close', 'Vendor reply']
    assert [h[1] for h in links(search.box(store, 'is:hub'))] == ['The bank feed drops transfers']
    assert [h[1] for h in links(search.box(store, 'is:skill vendor'))] == ['Vendor reply'], 'the name first, and only what carries the word'
    assert not links(search.box(store, 'ledger when:today'), 'skill'), 'a day asks for what came in or was done'


def test_an_agents_search_is_shown_none_of_them(store):
    assert not {h['type'] for h in search.everything(store, 'ledger')['hits']} & {'skill', 'hub', 'page'}
