import json
from unittest import mock
from tests.test_agent_toolbox import world, tool, rpc, hdr, server, SRV, settle
from taskuary import slots, proposals, origin, outbound, agenttools, events
SIG = "----\nI'm building northwind.example to help people with their ledgers"
def test_probe():
    s, tid, mid = world()
    with mock.patch.object(server, 'store', s):
        def t(n, keep=False, **a):
            print('\n>>>', n, a); out = tool(tid, n, **a); print(out); keep or settle(s, tid); return out
        for n in ('linkedin', 'x', 'reddit'):
            c = s.get_connector_by_type(n); s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'Secret': 'tok'}, 'test')
        nets = lambda pic: ['linkedin', {'network': 'x', 'text': 'Three tools, compared.', 'media': pic}, {'network': 'reddit', 'subreddit': 'smallbusiness', 'title': 'Three tools', 'media': pic}]
        t('propose', kind='post', text='We compared three tools.', networks=nets('not-made-yet.png'))
        t('propose', kind='post', text='z' * 300, networks=['linkedin', 'x'])
        s.set_setting('post_signature', SIG, 'owner')
        said, _ = t('propose', keep=True, kind='post', network='reddit', subreddit='ledgers', title='Closing the books', text='How we close a month.', why='Nothing is named or linked.')
        rid = json.loads(said)['review']
        print('STANDS', events.stands(s, [rid]))
        s.decide_review(rid, 'rejected', None, 'owner')
        print('CAME', agenttools.card_came(s, s.get_review(rid)))
        print('STANDS', events.stands(s, [rid]))
