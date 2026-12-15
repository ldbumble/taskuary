from unittest.mock import Mock, patch

from taskuary import reports, suggest


def test_prose_does_not_match_an_incidental_word_or_hidden_title_tail():
    store = Mock()
    store.lore_posts.return_value = [
        dict(LoreId=1, Title='Nightly roster sync finished'),
        dict(LoreId=2, Title='Nightly roster sync ' + 'details ' * 12 + 'finished'),
    ]
    with patch.object(suggest, 'pools', return_value={'system': [], 'note': suggest._notes(store)}):
        assert not suggest.candidates(store, 'oh you seem finished')
        assert [c['id'] for c in suggest.candidates(store, 'finished')] == ['1']
        assert [c['id'] for c in suggest.candidates(store, 'open roster sync')] == ['1', '2']


def test_sql_table_search_across_databases_after_picking_query():
    store = Mock()
    sid = '8'
    system = dict(id=sid, type='mssql', label='Microsoft SQL Server')
    calls = []

    def execute(cfg):
        q = cfg['query']
        calls.append(q)
        if 'sys.databases' in q:
            return reports.rows_out([dict(s='dbo', n='Local'), dict(db='Other]Db')], cfg['max_rows'])
        assert '[Other]]Db].INFORMATION_SCHEMA.TABLES' in q
        return reports.rows_out([dict(s='Other]Db.dbo', n=f'apTable{i}') for i in range(6000)] +
                                [dict(s='Other]Db.dbo', n='zzInvoiceHistory')], cfg['max_rows'])

    with patch.object(reports, 'resolve_cfg', side_effect=lambda _, cfg: cfg), patch.dict(reports.REGISTRY, mssql=execute), \
            patch.object(suggest, 'pools', return_value={'system': [system]}), patch.dict(suggest._OBJECTS, {}):
        rows = suggest._listing(store, system, suggest._how(system))
        assert len(rows) == 6002
        suggest._OBJECTS[id(store), sid] = (0, rows)
        text = 'use Microsoft SQL Server Query Microsoft SQL Server '
        def find(part):
            return suggest.candidates(store, text + part, picked=[dict(kind='system', id=sid), dict(kind='action', id='read:8:mssql')],
                                      skip=[[4, 24], [25, len(text) - 1]])
        assert len(find('')) == 6
        for part in ['invo', 'zzInvoice', 'Other]Db.dbo.zzInv', 'history']:
            [hit] = find(part)
            assert hit['id'] == '8:Other]Db.dbo.zzInvoiceHistory'
            assert hit['match'] == part
        assert not find('absent')
        assert len(calls) == 2
