"""The opening screen's two lines (since.py): what happened since six last evening, and what was learned this week -
counted from the store, said only when there is something to say."""
import unittest
from datetime import datetime
from taskuary import since, welcome
from taskuary.store import MemoryStore

NOW = datetime(2026, 10, 7, 9, 0)


class SinceTests(unittest.TestCase):
    def test_overnight_counts_mail_sent_since_last_here_and_reports_run_since(self):
        s = MemoryStore()
        s.set_setting(welcome.SEEN_KEY, '2026-10-06 18:00:00', 't')
        for sent, ch in (('2026-10-06 19:00:00', 'email'), ('2026-10-07 07:00:00', 'teams'), ('2026-10-06 17:00:00', 'email'),
                         ('2026-10-07 06:00:00', 'report')):
            mid = s.add_message({'ExternalId': f'x{sent}{ch}', 'Channel': ch, 'Subject': 's', 'BodyText': 'b', 'SentAt': sent, 'Status': 'routed'})
            s._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', (sent, mid))
        out = since.overnight(s, NOW)
        self.assertEqual((out['mail'], out['reports']), (2, 1))                     # 17:00 was before they left
        self.assertEqual(out['line'], 'Overnight: 2 messages read, 1 report ran.')
        self.assertEqual(out['heading'], 'Overnight · since Tue 6:00 PM')

    def test_a_backfill_read_this_morning_is_not_what_came_in_last_night(self):
        """B5 (2026-10-11): counted by CreatedAt, a first install's 14-day backfill was "since last night"."""
        s = MemoryStore()
        for n in range(5):
            mid = s.add_message({'ExternalId': f'b{n}', 'Channel': 'email', 'Subject': 's', 'BodyText': 'b', 'SentAt': f'2026-09-2{n} 10:00:00', 'Status': 'routed'})
            s._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', ('2026-10-07 08:30:00', mid))
        s.add_message({'ExternalId': 'h', 'Channel': 'email', 'Subject': 's', 'BodyText': 'b', 'SentAt': '2026-10-07 07:00:00', 'Status': 'history'})
        self.assertEqual(since.overnight(s, NOW)['mail'], 0)

    def test_only_a_session_that_finished_counts_as_finished(self):
        # a transcript row is filed when a hook names the session and again when a close kills it - neither is a finish (B3). A turn that
        # ended with nothing after it is (the owner, 2026-12-12: no `--done`, the last words are the answer); one whose question or card
        # came after it waits on him
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'open'}, 'o')
        for sid, kinds in (('a', ('working', 'turn_end')), ('b', ('working', 'disconnected')), ('c', ('working',)),
                           ('d', ('working', 'turn_end', 'input_needed')), ('e', ('working', 'turn_end', 'idled'))):
            s.note_session_id(tid, sid, f'ext-{sid}', 'coding')
            for k in kinds: s.add_worker_event({'TaskId': tid, 'Sid': sid, 'Kind': k})
        s._exec("UPDATE transcript SET CreatedAt='2026-10-07 01:00:00'"); s._exec("UPDATE worker_event SET CreatedAt='2026-10-07 01:00:00'")
        out = since.overnight(s, NOW)
        self.assertEqual((out['sessions'], out['stopped']), (2, 1))
        self.assertEqual(out['line'], 'Since last night: 2 agents finished, 1 stopped before finishing.')

    def test_the_hidden_guide_chat_retired_by_new_chat_is_not_a_task_closed(self):
        """B16: New chat closes the internal guide conversation - "1 task closed" on a quiet morning was that."""
        from taskuary import general
        s = MemoryStore()
        dock = general.dock_task(s, 'owner')[0]['TaskId']
        mine = s.create_task({'Title': 'Send Erin the totals', 'Kind': 'task', 'Status': 'open'}, 'owner')
        for t in (dock, mine): s._exec("UPDATE task SET Status='done', ClosedAt='2026-10-07 01:00:00' WHERE TaskId=?", (t,))
        out = since.overnight(s, NOW)
        self.assertEqual(out['closed'], 1)
        self.assertEqual(out['line'], 'Since last night: 1 task closed.')

    def test_a_quiet_night_says_nothing(self):
        self.assertEqual(since.overnight(MemoryStore(), NOW)['line'], '')
        self.assertEqual(since.learned(MemoryStore(), NOW)['line'], '')

    def test_learned_counts_the_lines_that_went_into_use_this_week_and_are_still_in_use_each_once(self):
        """It counted every guess born and every rule promoted - rebirths and double counts too - and said "Learned this week: 32"
        over about three real things (the Advisor and memory design, 2026-10-23). In use is what he said, or what his own acts bore out."""
        from taskuary import memory
        s = MemoryStore()
        live = memory.infer(s, 'Alex answers vendors himself.', 'vendors', ['mem1', 'mem2'])
        memory.infer(s, 'Alex files newsletters.', 'newsletters', ['mem4'])
        self.assertEqual(since.learned(s, datetime.now())['line'], '', 'a line still being seen is not in use')
        for e in ('mem3', 'mem5', 'mem6'): memory.infer(s, 'Alex answers vendors himself.', 'vendors', [e])      # seen again: one line, in use
        out = since.learned(s, datetime.now())
        self.assertEqual(out['line'], 'This week: 1 now in use')
        self.assertEqual(out['latest'], 'Alex answers vendors himself.')
        memory.mark(s, live['key'], 'forget')
        self.assertEqual(since.learned(s, datetime.now())['line'], '')


class WhatChangedTests(unittest.TestCase):
    """The opening card's top (the owner picked "A +", 2026-10-08): up to three cards for what changed while you were away - agents
    that finished, a report that said something, what was learned - and the newest Morning digest, folded under them."""
    def store(self):
        import json
        s = MemoryStore()
        self.digest = s.save_source({'Channel': 'report', 'Address': 'Morning digest', 'Active': 1,
                                     'ConfigJson': json.dumps({'type': 'digest', 'title': 'Morning digest'})}, 't')
        self.check = s.save_source({'Channel': 'report', 'Address': 'Export check', 'Active': 1,
                                    'ConfigJson': json.dumps({'type': 'taskuary', 'title': 'Export check'})}, 't')
        return s

    def test_agents_that_finished_then_a_report_fill_the_three_cards(self):
        s = self.store()
        for title in ('Fix the export', 'Rename the vendor', 'Archive the old ledger'):
            tid = s.create_task({'Title': title, 'Kind': 'coding', 'Status': 'open'}, 'o')
            for k in ('working', 'turn_end'): s.add_worker_event({'TaskId': tid, 'Sid': f's{tid}', 'Kind': k})   # its turn ended, nothing after
        mid = s.add_message({'ExternalId': 'r1', 'Channel': 'report', 'Subject': 'Export check — 1 real failure', 'BodyText': 'x'})
        s.add_report_run(self.check, {'at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'type': 'taskuary', 'title': 'Export check',
                                      'subject': 'Export check — 1 real failure', 'message_id': mid})
        got = since.cards(s)
        self.assertEqual([c['kind'] for c in got], ['agent', 'agent', 'report'], 'two agents at most, so a report gets its say')
        self.assertTrue(got[0]['key'].startswith('task:') and got[0]['label'].startswith('Agent finished · TQ-'))
        self.assertEqual((got[2]['key'], got[2]['text']), (f'report:{mid}', 'Export check: 1 real failure'))

    def test_the_newest_digest_is_handed_whole_with_when_it_was_written_and_what_reruns_it(self):
        s = self.store()
        self.assertEqual(since.digest(s), {'source_id': self.digest, 'at': None, 'text': '', 'writing': False, 'waiting': None})
        mid = s.add_message({'ExternalId': 'd1', 'Channel': 'report', 'Subject': 'Morning digest', 'BodyText': 'People want\n1. Erin wants the export.'})
        s.add_report_run(self.digest, {'at': '2026-10-08 08:00:45', 'type': 'digest', 'title': 'Morning digest', 'message_id': mid})
        self.assertEqual(since.digest(s), {'source_id': self.digest, 'at': '2026-10-08 08:00:45', 'today': False, 'writing': False, 'waiting': None, 'text': 'People want\n1. Erin wants the export.'})
        self.assertNotIn('digest', [c.get('text', '').lower() for c in since.cards(s)], 'the digest is the line under the cards, not a card')
        # the evidence the model was handed rides under the brief; the folded digest is the brief alone
        from taskuary.reports import RAW_MARK
        mid = s.add_message({'ExternalId': 'd2', 'Channel': 'report', 'Subject': 'Morning digest',
                             'BodyText': f"People want\n1. Erin wants the export.{RAW_MARK}THEIR ASKS YOU HAVE NOT ANSWERED:\n  Erin asked"})
        s.add_report_run(self.digest, {'at': '2026-10-09 08:00:45', 'type': 'digest', 'title': 'Morning digest', 'message_id': mid})
        self.assertEqual(since.digest(s)['text'], 'People want\n1. Erin wants the export.')

    def test_a_report_whose_subject_is_only_a_heading_shows_its_first_real_line(self):
        s = self.store()
        mid = s.add_message({'ExternalId': 'r2', 'Channel': 'report', 'Subject': 'Export check — Errors:', 'BodyText': 'x'})
        s.add_report_run(self.check, {'at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'type': 'taskuary', 'title': 'Export check',
                                      'subject': 'Export check — Errors:', 'message_id': mid,
                                      'summary': 'Errors:\n- The ledger export failed twice: read timed out after 600s.\n- More detail'})
        self.assertEqual(since.cards(s)[0]['text'], 'Export check: The ledger export failed twice: read timed out after 600s.')


def test_home_uses_today_and_dashboard_prices_without_reading_the_digest():
    from unittest.mock import patch
    s = MemoryStore()
    for day, cost in [('06', 9), ('07', 0.25), ('07', None)]:
        s.add_brain_route({'At': f'2026-10-{day} 08:15:00', 'Job': 'triage', 'Model': 'unknown-test',
                           'Pick': 'connector:8', 'Cost': cost})
    with patch.object(since, 'digest', side_effect=AssertionError('no snapshot')):
        d = since.live(s, NOW)
        assert sum(d['spend'].values()) == .25 and d['unknown'] == 1
        assert not d['estimated'] and d['closed'] == 0
        s.add_brain_route({'At': '2026-10-07 08:40:00', 'Job': 'general', 'Cost': .75})
        assert sum(since.live(s, NOW)['spend'].values()) == 1


def test_today_separates_plan_value_from_metered_api_and_reported_cost():
    from unittest.mock import patch
    s = MemoryStore()
    def add(pick, job='general', **fields):
        s.add_brain_route(dict(At='2026-10-07 08:00:00', Pick=pick, Job=job, Ran='fixture',
                               TokensIn=1_000_000, Cached=400_000, TokensOut=100_000, **fields))
    def cid(name):
        return s.get_connector_by_type(name)['ConnectorId']
    add('cli:codex')
    add('cli:claude', 'coding')
    add(f"connector:{cid('chatgpt')}", 'advisor')
    add(f"cli:card-{cid('anthropic')}", 'triage')
    add(f"connector:{cid('ollama')}")
    add('cli:codex', Cost=0.25)
    add('cli:claude', Cost=0)
    with patch('taskuary.aiusage.price_of', return_value=[3, 15, 0.3]):
        d = since.live(s, NOW)
    assert d['spend'] == {'Tasks': 0.25, 'Triage': 3.42}
    assert d['plan_equivalent'] == {'Tasks': 6.84, 'Advisor': 3.42}
    assert d['estimated'] and d['unknown'] == d['plan_unknown'] == 0


def test_today_counts_missing_usage_and_prices_separately():
    s = MemoryStore()
    for pick in ['cli:codex', 'connector:7']:
        for extra in [dict(Ran='claude-sonnet-4-5'), dict(Ran='unknown-test', TokensIn=123)]:
            s.add_brain_route(dict(At='2026-10-07 08:00:00', Job='general', Pick=pick, **extra))
    d = since.live(s, NOW)
    assert d['plan_unknown'] == d['unknown'] == 2
    assert d['plan_equivalent'] == d['spend'] == {}


def test_pricing_includes_cache_retention_and_exposes_actual_model_and_unpriced_tokens():
    s = MemoryStore()
    at = '2026-10-07 09:00:00'
    rid = s.add_brain_route(dict(At=at, Job='general', Pick='cli:claude', Model='claude-fable-5-2'))
    s.add_brain_usage(rid, 100, {'model': 'claude-fable-5', 'in': 49584000, 'cached': 48582739,
                                 'write': 1000777, 'write1h': 1000777, 'out': 252862})
    s.add_brain_route(dict(At=at, Pick='cli:codex', Job='general', Ran='unlisted', TokensIn=777, TokensOut=11))
    s.add_brain_route(dict(At=at, Pick='cli:codex', Job='general', Ran='gpt-6.3-astra',
                           TokensIn=1000000, Cached=900000, TokensOut=10000))
    d = since.live(s, NOW)
    models = {m['model']: m for m in d['usage_models']}
    assert models['claude-fable-5']['amount'] == 81.246219
    assert models['claude-fable-5']['requested'] == 'claude-fable-5-2'
    assert models['gpt-6.3-astra']['amount'] == 1.56
    assert not d['spend'] and d['plan_unknown'] == 1
    assert models['unlisted']['input'] == 777 and models['unlisted']['output'] == 11
    assert len(d['tokens_by_start_hour']) == 24
    assert d['tokens_by_start_hour'][9] == 49584000 + 252862 + 1000000 + 10000 + 777 + 11
    assert sum(d['tokens_by_start_hour']) == d['tokens_by_start_hour'][9]


def test_today_activity_counts_agent_turns_and_triage_separately():
    s = MemoryStore()
    at = '2026-10-07 09:00:00'
    rid = s.add_brain_route(dict(At=at, Job='coding', Pick='cli:codex'))
    for _ in range(2):
        s.add_brain_usage(rid, 100, {'model': 'unlisted', 'in': 100, 'cached': 80, 'out': 5})
    s.add_brain_route(dict(At=at, Job='rank', Pick='connector:7', TokensIn=12, TokensOut=2, Cost=0.01))
    s.add_brain_route(dict(At=at, Job='coding', Pick='cli:codex'))
    d = since.live(s, NOW)
    assert d['tokens_by_activity'] == {'plan': {'Tasks': 210}, 'api': {'Triage': 14}}
    assert d['spend'] == {'Triage': 0.01}
    assert sum(d['tokens_by_start_hour']) == 224


def test_hipaa_usage_matches_dashboard_and_never_blends_into_api():
    from taskuary import dashboards
    s = MemoryStore()
    cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
    now = datetime.now()
    def add(pick, cost):
        s.add_brain_route(dict(At=now.isoformat(sep=' '), Pick=pick, Job='general', Ran='gpt-5.4',
                               TokensIn=100, Cached=80, TokensOut=10, Cost=cost))
    add(f'connector:{cid}', None)
    add(f'cli:card-{cid}', 0.25)
    def check(expected):
        d = since.live(s, now)
        assert d['tokens_by_activity'] == expected
        assert d['hipaa_reported'] == {'Tasks': .25}
        assert d['unknown'] == 0
        data = dashboards.collect(s, dashboards.GLANCE)
        overview = dashboards._panel(dashboards.GLANCE, data, dashboards.GLANCE['components'][0], 7)
        return d, overview[-1]
    expected = {'hipaa': {'Tasks': 220}}
    d, line = check(expected)
    assert not d['spend']
    assert line == '- AI tokens: 220 (220 HIPAA AI, $0.25 HIPAA AI reported)'
    add('cli:codex', None)
    add('connector:99999', .5)
    d, line = check({**expected, 'api': {'Tasks': 110}, 'plan': {'Tasks': 110}})
    assert d['spend'] == {'Tasks': .5}
    assert line == '- AI tokens: 440 (110 Subscription, 220 HIPAA AI, 110 API, $0.50 API estimate, $0.25 HIPAA AI reported)'
