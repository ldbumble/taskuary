"""The Hub holds PAGES as well as notes, and a job can be carried to another Taskuary.

A note is a line and a paragraph. What a newcomer needs is the explanation those lines add up to - how one system works, whole - and that
does not fit in 700 characters, was never searched past its first 1,500, and could not leave the install it was written on. So: a page
(its words under headings, read a passage at a time), its revisions kept, a standing that says whether anybody checked it, one search for
every road an agent reads the Hub by, and a pack - the Hub's entries and the skills picked - out as a zip and in by the owner's press.
"""
import base64, io, json, zipfile

import pytest
from fastapi.testclient import TestClient

import fake_embed
from taskuary import context, handbook, hubpack, knowledge, server, skills, skillshare
from taskuary.store import MemoryStore

WHY = 'traced through three failing runs against the ledger'
DEEP = 'Refunds post on the fifteenth because the bank file is cut the night before.'


def _page(s, **kw):
    body = '## How it works\n' + 'The export runs nightly. ' * 90 + '\n\n## Refund timing\n' + DEEP + '\n\n## Who to ask\nGail Moreno owns it.'
    assert body.index(DEEP) > 2_000
    return handbook.post(s, 'Payworth export', body, 'payworth', 'page', kw.pop('author', 'coding'), why_earned=WHY, **kw)


# ── a page: longer than a note, and read a passage at a time ────────────────────────────────────────────────────────
def test_a_page_holds_what_a_note_refuses():
    s = MemoryStore()
    with pytest.raises(ValueError, match='page'): handbook.post(s, 'Payworth export', 'x' * 900, 'payworth', 'howto')
    p = _page(s)
    assert p['Kind'] == 'page' and p['Rev'] == 1 and len(p['Body']) > 2_000 and p['Uid']
    with pytest.raises(ValueError): handbook.post(s, 'Too long', 'x' * (handbook.PAGE_MAX + 1), 'payworth', 'page')


@pytest.mark.parametrize('embedder', [True, False])
def test_a_fact_under_a_page_s_last_heading_is_found_on_every_road(embedder):
    """It sat past character 2,000: the ranking read a body's first 1,500, and the knowledge shelf answered with its start."""
    s = MemoryStore(); p = _page(s)
    tid = s.create_task({'Title': 'a refund question', 'Kind': 'general', 'Source': 'manual', 'OriginBase': 'owner'}, 'owner')
    # ...by its meaning where an embedder runs (a question sharing no word with it), else by the words it carries
    q = 'payout schedule' if embedder else 'refunds bank file fifteenth'
    with (fake_embed.meaning({'refund': ['payout schedule', 'Refunds post on the fifteenth']}) if embedder else fake_embed.no_embedder()):
        for hit in (handbook.search(s, q, 4)[0], context.search_past(s, tid, q)['hub'][0]):
            assert DEEP in handbook.says(hit) or DEEP in hit.get('says', '')
        assert DEEP in knowledge._hub(s, q, 4)[0]['snippet']
        _, rows = handbook.run_hub_search({'store': s, 'query': q})
        row = json.loads(rows.splitlines()[0])
        assert row['id'] == p['LoreId'] and DEEP in row['says'] and 'hub_page' in row['more'] and row['standing'] == 'observed'


def test_a_question_nothing_bears_on_gets_nothing():
    """The best-voted entries on other things were handed back on a miss: an answer about the wrong system, said as the Hub's."""
    s = MemoryStore(); _page(s)
    with fake_embed.no_embedder():
        assert handbook.search(s, 'kitchen rota zebra', 4) == []
        assert handbook.block(s, 'kitchen rota zebra') == ''
        head, rows = handbook.run_hub_search({'store': s, 'query': 'kitchen rota zebra'})
    assert 'nothing matched' in head and not rows.strip()


def test_a_page_is_read_whole_or_by_one_heading():
    s = MemoryStore(); p = _page(s)
    head, body = handbook.run_hub_page({'store': s, 'id': p['LoreId']})
    assert 'revision 1' in head and 'observed' in head and DEEP in body and 'The export runs nightly' in body
    _, one = handbook.run_hub_page({'store': s, 'title': 'payworth EXPORT', 'section': 'refund timing'})
    assert one.strip() == DEEP
    with pytest.raises(ValueError, match='How it works'): handbook.run_hub_page({'store': s, 'id': p['LoreId'], 'section': 'nope'})
    with pytest.raises(ValueError, match='hub_search'): handbook.run_hub_page({'store': s, 'id': 999})


# ── an edit is a revision; what was checked stays checked only while its words stand ────────────────────────────────
def test_an_edit_keeps_the_words_before_it_and_names_the_revision_it_read():
    s = MemoryStore(); p = _page(s)
    with pytest.raises(ValueError, match='"rev": 1'): handbook.post(s, 'Payworth export', '## New\nwords', 'payworth', 'page', 'coding')
    e = handbook.post(s, 'Payworth export', '## New\nwords', 'payworth', 'page', 'coding', rev=1)
    assert e['edited'] and e['Rev'] == 2 and e['LoreId'] == p['LoreId'] and e['Body'] == '## New\nwords'
    assert [(r['Rev'], DEEP in r['Body']) for r in s.lore_revs(p['LoreId'])] == [(1, True)]
    with pytest.raises(ValueError, match='revision 2 now, not 1'): handbook.post(s, 'Payworth export', '## Stale\nedit', 'payworth', 'page', 'coding', rev=1)
    assert handbook.post(s, 'Payworth export', '## New\nwords', 'payworth', 'page', 'assistant')['merged']      # the same words again: agreement


def test_only_a_check_against_evidence_verifies_and_new_words_undo_it():
    s = MemoryStore(); p = _page(s)
    handbook.vote(s, p['LoreId'], 1, 'assistant')
    assert handbook.standing(s.lore_get(p['LoreId'])) == 'observed'                 # agreed with, used: never checked
    with pytest.raises(ValueError, match='evidence'): handbook.verify(s, p['LoreId'], 'owner', 'looks right')
    v = handbook.verify(s, p['LoreId'], 'owner', 'ran the export against the ledger on the fifteenth')
    assert handbook.standing(v).startswith('verified ') and v['VerifiedBy'] == 'owner'
    e = handbook.post(s, 'Payworth export', '## New\nwords', 'payworth', 'page', 'owner')
    assert e['Rev'] == 2 and handbook.standing(e) == 'observed' and not e['Evidence']


def test_an_agent_does_not_write_over_the_owner_s_words_or_a_verified_page():
    s = MemoryStore()
    mine = handbook.post(s, 'Close calendar', '## When\nThe first Wednesday.', 'finance', 'page', 'owner')
    with pytest.raises(ValueError, match='hub_comment'): handbook.post(s, 'Close calendar', '## When\nThe second.', 'finance', 'page', 'coding', rev=1)
    p = _page(s); handbook.verify(s, p['LoreId'], 'owner', 'ran the export against the ledger on the fifteenth')
    with pytest.raises(ValueError, match='verified'): handbook.post(s, 'Payworth export', '## New\nwords', 'payworth', 'page', 'coding', rev=1)
    assert s.lore_get(mine['LoreId'])['Rev'] == 1 and s.lore_get(p['LoreId'])['Rev'] == 1


def test_the_api_shows_a_page_s_revisions_and_takes_his_verification():
    c, s = TestClient(server.app), server.store
    p = handbook.post(s, 'Trainly sync', '## How\nNightly.', 'trainly-pages', 'page', 'coding', why_earned=WHY)
    r = c.post('/api/hub', json={'title': 'Trainly sync', 'body': '## How\nHourly.', 'topic': 'trainly-pages', 'kind': 'page'})
    assert r.status_code == 200 and r.json()['Rev'] == 2
    assert c.post(f"/api/hub/{p['LoreId']}/verify", json={'evidence': 'no'}).status_code == 422
    assert c.post(f"/api/hub/{p['LoreId']}/verify", json={'evidence': 'read the scheduler config on the box today'}).json()['VerifiedAt']
    one = c.get(f"/api/hub/{p['LoreId']}").json()
    assert [x['Body'] for x in one['revisions']] == ['## How\nNightly.'] and one['VerifiedBy']


# ── a job, out and in ───────────────────────────────────────────────────────────────────────────────────────────────
def _skill(name='close-the-month'):
    skills.write(name, f'---\nname: {name}\ndescription: Close the month in the ledger, step by step.\n---\n# Close\n1. Lock the period.\n')
    return name


def _packed(s, **kw):
    out = hubpack.export(s, **kw)
    return out, zipfile.ZipFile(io.BytesIO(out['data']))


def test_a_pack_is_a_folder_a_person_can_read_and_carries_nothing_private():
    s = MemoryStore(); slug = _skill()
    tid = s.create_task({'Title': 'the export question', 'Kind': 'coding', 'Source': 'manual', 'OriginBase': 'owner'}, 'owner')
    p = handbook.post(s, 'Payworth export', '## How\nNightly. See [[Close calendar]].', 'payworth', 'page', 'coding', task_id=tid, cwd='C:/code/ledger', why_earned=WHY)
    handbook.post(s, 'Close calendar', 'The first Wednesday.', 'finance', 'decision', 'owner')
    s.lore_comment(p['LoreId'], 'held up in March', 'owner')
    gone = handbook.post(s, 'An old idea', 'no longer true', 'finance', 'new_idea', 'owner'); s.lore_retire(gone['LoreId'])
    handbook.post(s, 'The gateway login', 'password: hunter2-very-secret', 'payworth', 'howto', 'owner')
    out, z = _packed(s, skill_names=[slug])
    names = set(z.namelist())
    assert {'manifest.json', 'index.md', 'hub/payworth/Payworth export.md', 'hub/finance/Close calendar.md', f'skills/{slug}/SKILL.md'} <= names
    assert not any('old idea' in n.lower() or 'gateway' in n.lower() for n in names)
    assert [w['title'] for w in out['withheld']] == ['The gateway login'] and out['pages'] == 2 and out['skills'] == [slug]
    everything = b'\n'.join(z.read(n) for n in names).decode()
    assert 'hunter2' not in everything and 'C:/code/ledger' not in everything and f'TQ-{tid:04d}' not in everything and '"TaskId"' not in everything
    page = z.read('hub/payworth/Payworth export.md').decode()
    assert page.startswith('---\n') and '[[Close calendar]]' in page and 'held up in March' in page
    assert '](<hub/payworth/Payworth export.md>)' in z.read('index.md').decode()


def test_a_pack_comes_in_shown_first_unverified_and_never_twice():
    a, b = MemoryStore(), MemoryStore(); slug = _skill('reconcile-the-bank')
    p = _page(a); handbook.verify(a, p['LoreId'], 'owner', 'ran the export against the ledger on the fifteenth')
    data = hubpack.export(a, skill_names=[slug])['data']
    seen = hubpack.read_in(b, data)
    assert [(x['title'], x['state']) for x in seen['pages']] == [('Payworth export', 'new')] and not b.lore_posts(limit=5)      # nothing written yet
    assert all(not k.startswith('_') for x in hubpack.shown(seen)['pages'] for k in x)
    with pytest.raises(hubpack.Refused, match='not what was shown'): hubpack.save(b, data, 'another-hash')
    out = hubpack.save(b, data, seen['shown'], workstream='day-job')
    got = b.lore_posts(limit=5)[0]
    assert out['added'] == 1 and got['Uid'] == p['Uid'] and got['Workstream'] == 'day-job' and got['Origin'].startswith('imported:')
    assert handbook.standing(got) == 'observed' and DEEP in got['Body']                    # what another install checked is not checked here...
    assert any('verified where it came from' in c['Body'] for c in b.lore_comments(got['LoreId']))        # ...it is said under the page
    assert out['skills'] and out['skills'][0] in skills.off() and skills.origins().get(out['skills'][0]) == 'imported'
    again = hubpack.read_in(b, data)
    assert [x['state'] for x in again['pages']] == ['same']
    assert hubpack.save(b, data, again['shown'])['added'] == 0 and len(b.lore_posts(limit=5)) == 1


def test_his_own_edit_survives_an_import_unless_he_takes_theirs():
    a, b = MemoryStore(), MemoryStore(); _page(a)
    data = hubpack.export(a)['data']
    hubpack.save(b, data, hubpack.read_in(b, data)['shown'])
    lid = b.lore_posts(limit=1)[0]['LoreId']
    handbook.post(b, 'Payworth export', '## Mine\nMy correction.', 'payworth', 'page', 'owner')
    seen = hubpack.read_in(b, data)
    assert [(x['state'], x['mine']) for x in seen['pages']] == [('differs', lid)]
    assert hubpack.save(b, data, seen['shown'])['kept'] == 1 and b.lore_get(lid)['Body'] == '## Mine\nMy correction.'
    assert hubpack.save(b, data, seen['shown'], take=[seen['pages'][0]['id']])['updated'] == 1
    assert DEEP in b.lore_get(lid)['Body'] and b.lore_revs(lid)[0]['Body'] == '## Mine\nMy correction.'       # his words are the revision before


def test_a_pack_that_is_not_what_its_manifest_says_is_refused_whole():
    a, b = MemoryStore(), MemoryStore(); _page(a)
    z = zipfile.ZipFile(io.BytesIO(hubpack.export(a)['data']))
    def rebuilt(change):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as out:
            for n in z.namelist(): out.writestr(*change(n, z.read(n)))
        return buf.getvalue()
    edited = rebuilt(lambda n, d: (n, d + b'\nand a line nobody listed') if n.startswith('hub/') else (n, d))
    with pytest.raises(hubpack.Refused, match='manifest'): hubpack.read_in(b, edited)
    def outside(n, d):
        if n != 'manifest.json': return n, d
        m = json.loads(d); m['pages'][0]['path'] = '../../elsewhere.md'; return n, json.dumps(m).encode()
    with pytest.raises(hubpack.Refused): hubpack.read_in(b, rebuilt(outside))
    with pytest.raises(hubpack.Refused, match='not a zip'): hubpack.read_in(b, b'not a zip at all')
    with pytest.raises(skillshare.Refused, match='manifest'): hubpack.read_in(b, rebuilt(lambda n, d: ('notes.txt', d) if n == 'manifest.json' else (n, d)))
    assert not b.lore_posts(limit=5)


def test_the_pack_is_his_own_download_and_his_own_press():
    from taskuary import config, guard
    c, s = TestClient(server.app), server.store
    handbook.post(s, 'Spendly cards', '## Limits\nSet per department.', 'spendly-pack', 'page', 'coding', why_earned=WHY)
    agent = {'X-Taskuary-Token': config.load()['server']['agent_token'], guard.TASK_HDR: guard.task_proof(config.load()['server'], 999995)}
    assert c.get('/api/hub/pack', headers=agent).status_code == 403
    plan = c.get('/api/hub/pack', params={'plan': True}).json()
    assert any(p['title'] == 'Spendly cards' for p in plan['pages']) and all(not k.startswith('_') for p in plan['pages'] for k in p)
    assert c.get('/api/hub/pack').status_code == 400
    page = next(p for p in plan['pages'] if p['title'] == 'Spendly cards')
    selected = {'ids': str(page['id']), 'reviewed': page['hash']}
    assert c.get('/api/hub/pack', params={**selected, 'reviewed': 'stale'}).status_code == 409
    r = c.get('/api/hub/pack', params=selected)
    assert len(zipfile.ZipFile(io.BytesIO(r.content)).namelist()) == 3
    assert r.status_code == 200 and r.headers['content-type'] == 'application/zip'
    file = {'name': 'pack.zip', 'data': base64.b64encode(r.content).decode()}
    assert c.post('/api/hub/pack', json={'file': file}, headers=agent).status_code == 403
    seen = c.post('/api/hub/pack', json={'file': file}).json()
    assert any(p['title'] == 'Spendly cards' and p['state'] == 'same' for p in seen['pages'])
    card = s.get_connector_by_type('handbook')
    s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 0}, 'owner')
    try:
        blocked = c.post('/api/hub/pack', json={'file': file, 'save': True, 'shown': seen['shown']})
        assert (blocked.status_code, blocked.json()['detail']) == (403, handbook.OFF)
    finally:
        s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': card['Active']}, 'owner')
    assert c.post('/api/hub/pack', json={'file': file, 'save': True, 'shown': seen['shown']}).json()['added'] == 0
    assert c.post('/api/hub/pack', json={'file': file, 'save': True, 'shown': 'x'}).status_code == 400


def test_hub_task_boundaries_cover_direct_and_search_reads(monkeypatch):
    s = MemoryStore(); p = _page(s)
    s._exec('UPDATE lore SET Workstream=? WHERE LoreId=?', ('payroll', p['LoreId']))
    monkeypatch.setattr(handbook, 'scope', lambda store, tid: 'other')
    monkeypatch.setattr(handbook, 'from_stranger', lambda store, tid: False)
    cfg = {'store': s, '_task': 10, 'id': p['LoreId']}
    with pytest.raises(ValueError): handbook.run_hub_page(cfg)
    with pytest.raises(ValueError): handbook.run_hub_comment({**cfg, 'body': 'oops'})
    assert not knowledge._hub(s, 'refunds', 4, tid=10)
    monkeypatch.setattr(handbook, 'scope', lambda store, tid: 'payroll')
    assert DEEP in handbook.run_hub_page(cfg)[1]
    monkeypatch.setattr(handbook, 'from_stranger', lambda store, tid: True)
    with pytest.raises(ValueError): handbook.run_hub_page(cfg)
    assert not knowledge._hub(s, 'refunds', 4, tid=10)
    assert not handbook.run_hub_search({**cfg, 'query': 'refunds'})[1]


def test_pack_preview_expires_on_local_edit_and_preserves_markdown():
    a, b = MemoryStore(), MemoryStore(); _page(a)
    body = '## Script\n```\n    keep    spacing\n```'
    mine = handbook.post(b, 'Payworth export', body, 'payworth', 'page', 'owner')
    assert mine['Body'] == body
    data = hubpack.export(a)['data']; seen = hubpack.read_in(b, data)
    assert seen['pages'][0]['local'] == body and DEEP in seen['pages'][0]['preview']
    handbook.post(b, 'Payworth export', 'new correction', 'payworth', 'page', 'owner')
    with pytest.raises(hubpack.Refused, match='not what was shown'):
        hubpack.save(b, data, seen['shown'], [seen['pages'][0]['id']])
    assert b.lore_get(mine['LoreId'])['Body'] == 'new correction'


def test_skill_reimport_and_private_supporting_file():
    a, b = MemoryStore(), MemoryStore(); slug = _skill('repeatable-transfer')
    data = hubpack.export(a, ids=[], skill_names=[slug])['data']
    for count in (1, 0):
        got = hubpack.read_in(b, data)
        assert len(hubpack.save(b, data, got['shown'])['skills']) == count
    (skills.path_of(slug).parent / 'example.txt').write_text('C:/Users/example/private.txt')
    with pytest.raises(hubpack.Refused, match='private'): hubpack.export(a, skill_names=[slug])


def test_import_rolls_back_replacement_and_history_on_failure():
    a, b = MemoryStore(), MemoryStore(); p = _page(a)
    a.lore_comment(p['LoreId'], 'one more observation', 'owner')
    mine = handbook.post(b, 'Payworth export', 'keep me', 'payworth', 'page', 'owner')
    data = hubpack.export(a)['data']; seen = hubpack.read_in(b, data)
    b._exec("CREATE TRIGGER stop_import BEFORE INSERT ON lore_comment BEGIN SELECT RAISE(ABORT, 'failed comment'); END")
    with pytest.raises(hubpack.Refused, match='failed comment'):
        hubpack.save(b, data, seen['shown'], [seen['pages'][0]['id']])
    assert b.lore_get(mine['LoreId'])['Body'] == 'keep me' and b.lore_revs(mine['LoreId']) == []


def test_what_a_pack_leaves_out_says_why_in_its_own_words():
    """An entry citing a task number or a folder was listed as holding a credential: he could not tell what to fix."""
    s = MemoryStore()
    handbook.post(s, 'The gateway login', 'password: hunter2-very-secret', 'payworth', 'howto', 'owner')
    handbook.post(s, 'Where the export lands', 'It is written to C:\\exports\\nightly each night.', 'payworth', 'howto', 'owner')
    handbook.post(s, 'Why refunds post late', 'Worked out on TQ-0182.', 'payworth', 'howto', 'owner')
    why = {w['title']: w['why'] for w in hubpack.plan(s)['withheld']}
    assert 'credential' in why['The gateway login'] and 'folder' in why['Where the export lands'] and 'task' in why['Why refunds post late']


def test_one_profile_is_no_wall_on_the_hub():
    """With a single profile nothing is filed apart (workstreams.sees): a task under none still reads an entry carrying one."""
    s = MemoryStore()
    tid = s.create_task({'Title': 'a question', 'Kind': 'general', 'Source': 'manual', 'OriginBase': 'owner'}, 'owner')
    p = handbook.post(s, 'Close calendar', 'The first Wednesday.', 'finance', 'decision', 'owner')
    s._exec("UPDATE lore SET Workstream='day-job' WHERE LoreId=?", (p['LoreId'],))
    assert handbook.scope(s, tid) is None
    with fake_embed.no_embedder():
        assert [h['LoreId'] for h in handbook.search(s, 'close calendar', 4, workstream=handbook.scope(s, tid))] == [p['LoreId']]


def test_unassigned_selection_cannot_export_a_named_workstream():
    s = MemoryStore(); p = _page(s)
    s._exec("UPDATE lore SET Workstream='day-job' WHERE LoreId=?", (p['LoreId'],))
    shared = handbook.post(s, 'Shared calendar', 'Every Friday.', 'calendar', 'decision', 'owner')
    with pytest.raises(hubpack.Refused, match='workstream'):
        hubpack.export(s, ids=[p['LoreId'], shared['LoreId']])
    assert hubpack.export(s, ids=[shared['LoreId']])['pages'] == 1
    assert hubpack.export(s, workstream='day-job', ids=[p['LoreId']])['pages'] == 1
