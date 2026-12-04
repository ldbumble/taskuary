"""The decision models (TypeSafe's Jev, SubQ's Snap): unstructured state in, typed answers with calibrated probabilities out.

They emit no text at all, which is exactly why they can be a routing judge and can never be a brain.
One client owns the HTTP call for both, by the card's type, so reports.py never learns either.
"""
import json, unittest
from unittest import mock

from taskuary import decide


class TheCallTests(unittest.TestCase):
    def _reply(self, answers, status=200):
        r = mock.Mock(status_code=status)
        r.json.return_value = {'model': 'jev-latest', 'answers': answers, 'usage': {}}
        r.text = ''
        return r

    def test_one_call_carries_every_question(self):
        """N lines, one round trip - the whole reason this model suits the judge."""
        reply = self._reply({'work': {'type': 'noul', 'noul': 0.92},
                             'timeline': {'type': 'noul', 'noul': 0.10}})
        with mock.patch('taskuary.llm.post_retrying', return_value=reply) as post:
            out = decide.ask('sk-x', 'the run said 0 rows',
                          {'work': ('put it on the work rail', 'a job has not run in over two hours'),
                           'timeline': ('post it on the timeline', 'anything worth reading')})
        self.assertEqual(post.call_count, 1)
        url, headers, body, _timeout = post.call_args[0]
        self.assertEqual(url, 'https://api.typesafe.ai/v1/systemone')
        self.assertEqual(headers['Authorization'], 'Bearer sk-x')
        self.assertEqual(body['model'], 'jev-latest')
        self.assertEqual(body['state'], 'the run said 0 rows')
        self.assertEqual(body['questions']['work']['type'], 'noul')
        self.assertEqual(body['questions']['work']['instructions'], 'put it on the work rail')
        self.assertEqual(body['questions']['work']['criteria']['true'], 'a job has not run in over two hours')
        self.assertEqual(out, {'work': (True, 0.92), 'timeline': (False, 0.10)})

    def test_the_threshold_is_half_and_it_is_not_a_setting(self):
        reply = self._reply({'a': {'noul': 0.5}, 'b': {'noul': 0.49}})
        with mock.patch('taskuary.llm.post_retrying', return_value=reply):
            out = decide.ask('sk-x', 's', {'a': ('i', 'c'), 'b': ('i', 'c')})
        self.assertEqual(out['a'][0], True)
        self.assertEqual(out['b'][0], False)

    def test_a_refused_key_raises_rather_than_answering(self):
        """The caller turns a failure into 'unjudged', which reaches the owner. Swallowing it here
        would invent an answer nobody gave."""
        bad = mock.Mock(status_code=401, text='{"error":"invalid api key"}')
        with mock.patch('taskuary.llm.post_retrying', return_value=bad):
            with self.assertRaises(RuntimeError) as e:
                decide.ask('sk-bad', 's', {'a': ('i', 'c')})
        self.assertIn('401', str(e.exception))

    def test_an_endpoint_that_stayed_down_says_it_was_ridden_out(self):
        """529 is the endpoint's own problem, so the row says we tried rather than that we gave up."""
        down = mock.Mock(status_code=503, text='upstream unavailable')
        with mock.patch('taskuary.llm.post_retrying', return_value=down):
            with self.assertRaises(RuntimeError) as e:
                decide.ask('sk-x', 's', {'a': ('i', 'c')})
        self.assertIn('tries', str(e.exception))

    def test_a_missing_answer_raises_rather_than_guessing(self):
        reply = self._reply({'work': {'noul': 0.9}})
        with mock.patch('taskuary.llm.post_retrying', return_value=reply):
            with self.assertRaises(RuntimeError):
                decide.ask('sk-x', 's', {'work': ('i', 'c'), 'alert': ('i', 'c')})

    def test_no_key_is_a_failure_before_anybody_is_called(self):
        with mock.patch('taskuary.llm.post_retrying') as post:
            with self.assertRaises(RuntimeError):
                decide.ask('', 's', {'a': ('i', 'c')})
        post.assert_not_called()

    def test_a_credential_in_the_run_does_not_leave_the_building(self):
        """Every other hosted call is scrubbed at one seam - llm.build_llm wraps the brain it hands
        back. This road does not go through it, so it scrubs at its own door."""
        reply = self._reply({'a': {'noul': 0.9}})
        with mock.patch('taskuary.llm.post_retrying', return_value=reply) as post:
            decide.ask('sk-x', 'the backup job logged password=hunter2xyz and stopped',
                    {'a': ('i', 'anything with an api_key: abcdef123456 in it')})
        body = post.call_args[0][2]
        self.assertNotIn('hunter2xyz', body['state'])
        self.assertNotIn('abcdef123456', json.dumps(body['questions']))

    def test_no_questions_is_no_call(self):
        with mock.patch('taskuary.llm.post_retrying') as post:
            self.assertEqual(decide.ask('sk-x', 's', {}), {})
        post.assert_not_called()


class ItIsNotABrainTests(unittest.TestCase):
    """The load-bearing omission. AI_TYPES is what populates every brain picker, and a decision
    model chosen as the Assistant's brain would have nothing to say."""

    def test_typesafe_is_not_an_ai_type(self):
        from taskuary import llm
        self.assertNotIn('typesafe', llm.AI_TYPES)

    def test_the_card_exists_so_a_key_can_be_saved(self):
        from taskuary.store import MemoryStore
        self.assertTrue(MemoryStore().get_connector_by_type('typesafe'), 'no TypeSafe card to paste a key into')

    def test_it_never_reaches_the_brain_pickers(self):
        """The test that stops the assistant going mute."""
        from fastapi.testclient import TestClient
        from taskuary import server
        c = TestClient(server.app)
        cid = server.store.get_connector_by_type('typesafe')['ConnectorId']
        was = server.store.get_connector(cid)
        try:
            server.store.save_connector({'ConnectorId': cid, 'Secret': 'sk-x', 'Active': 1}, 't')
            values = [str(b.get('value') or '') for b in c.get('/api/brains').json()['data']]
            self.assertFalse([v for v in values if str(cid) in v],
                             f'the decision model is offered as a brain: {values}')
        finally:
            server.store.save_connector({'ConnectorId': cid, 'Secret': '',
                                         'Active': int(was['Active'] or 0)}, 't')

    def test_its_test_button_asks_jev_a_question_instead_of_for_a_completion(self):
        """A card that tests green through the wrong road is the exact failure the wizard exists to
        prevent: llm.test_ai asks for a completion, and this model has none to give."""
        from taskuary import channels
        from taskuary.store import MemoryStore
        s = MemoryStore()
        cid = s.get_connector_by_type('typesafe')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'sk-x', 'Active': 1}, 't')
        with mock.patch('taskuary.decide.ask', return_value={'ok': (True, 0.83)}) as ask:
            with mock.patch('taskuary.llm.test_ai', side_effect=AssertionError('no completion may be asked for')):
                out = channels.test_connector(s, cid)
        self.assertTrue(out['ok'], out)
        self.assertEqual(ask.call_args[0][0], 'sk-x')
        self.assertIn('0.83', out['detail'])



class TheWordingItIsGivenTests(unittest.TestCase):
    """A description weighed against its own negation is not a question.

    `false` used to be the owner's sentence with "not this:" glued on, which describes no state at
    all - and on real runs Jev answered 0.43 / 0.49 / 0.51 / 0.62 on lines the chat judge said yes to
    every time, so the 0.5 cut was deciding coin flips (the owner, 2026-09-17: "fix the jev wording").
    """

    def _body(self, questions):
        r = mock.Mock(status_code=200, text='')
        r.json.return_value = {'answers': {n: {'noul': 0.9} for n in questions}}
        with mock.patch('taskuary.llm.post_retrying', return_value=r) as post:
            decide.ask('sk-x', 's', questions)
        return post.call_args[0][2]

    def test_the_false_side_describes_a_state_rather_than_negating_the_true_one(self):
        q = self._body({'work': ('i', 'a job has not run in over two hours')})['questions']['work']
        self.assertEqual(q['criteria']['true'], 'a job has not run in over two hours')
        self.assertNotIn('not this:', q['criteria']['false'])
        self.assertNotIn('a job has not run', q['criteria']['false'])
        self.assertEqual(q['criteria']['false'], decide.FALSE)

    def test_the_owners_sentence_is_sent_word_for_word(self):
        """`see the prompt` is only worth having if the card and the call cannot drift."""
        said = 'any unit under 70, and only on a weekday'
        self.assertEqual(self._body({'w': ('i', said)})['questions']['w']['criteria']['true'], said)


class SubQTests(unittest.TestCase):
    """SubQ's Snap speaks the same decisions API as Jev, so it is a catalogue entry on the one client - never a second client.
    Every road that offers Jev (the judge picker, Test connection, the ranker's card) offers it the same way."""

    def _reply(self, answers, status=200):
        r = mock.Mock(status_code=status, text='')
        r.json.return_value = {'model': 'subq-snap-1.3', 'answers': answers, 'usage': {'input_tokens': 9, 'output_tokens': 0}}
        return r

    def test_the_card_type_picks_the_address_and_the_model(self):
        with mock.patch('taskuary.llm.post_retrying', return_value=self._reply({'a': {'type': 'noul', 'noul': 0.77}})) as post:
            out = decide.ask('sk-subq', 's', {'a': ('i', 'c')}, kind='subq')
        url, headers, body, _t = post.call_args[0]
        self.assertEqual(url, 'https://api.subq.ai/v1/systemone')
        self.assertEqual(headers['Authorization'], 'Bearer sk-subq')
        self.assertEqual(body['model'], 'subq-snap-latest')
        self.assertEqual(out, {'a': (True, 0.77)})

    def test_both_decide_and_only_subq_also_writes(self):
        from taskuary import llm
        self.assertEqual(set(decide.types()), {'typesafe', 'subq'})
        self.assertNotIn('typesafe', llm.AI_TYPES)      # ...Jev answers typed questions only
        self.assertIn('subq', llm.AI_TYPES)             # ...SubQ's one key also writes, through its OpenAI-shaped chat model

    def test_the_same_scrub_at_its_door(self):
        with mock.patch('taskuary.llm.post_retrying', return_value=self._reply({'a': {'noul': 0.9}})) as post:
            decide.ask('sk-x', 'the job logged password=hunter2xyz', {'a': ('i', 'c')}, kind='subq')
        self.assertNotIn('hunter2xyz', post.call_args[0][2]['state'])

    def test_a_key_not_allowed_the_model_says_so_exactly(self):
        """403 model_not_allowed: the provider's own error_type and message, not a bare status."""
        bad = mock.Mock(status_code=403, text='')
        bad.json.return_value = {'detail': {'error_type': 'model_not_allowed', 'message': 'this key cannot use subq-snap-latest'}}
        with mock.patch('taskuary.llm.post_retrying', return_value=bad):
            with self.assertRaises(RuntimeError) as e:
                decide.ask('sk-x', 's', {'a': ('i', 'c')}, kind='subq')
        self.assertIn('SubQ answered 403', str(e.exception))
        self.assertIn('model_not_allowed: this key cannot use subq-snap-latest', str(e.exception))

    def test_the_decision_model_named_on_the_card_is_the_model_sent_never_its_chat_model(self):
        # ...one box for both sent Snap's questions to the Savant he picked for chat: 422 Unknown model 'subq-savant-latest'
        row = {'Type': 'subq', 'Secret': 'sk-x', 'ConfigJson': json.dumps({'model': 'subq-savant-latest', 'decision_model': 'subq-snap-1.3'})}
        with mock.patch('taskuary.llm.post_retrying', return_value=self._reply({'a': {'noul': 0.2}})) as post:
            decide.ask_card(row, 's', {'a': ('i', 'c')})
        self.assertEqual(post.call_args[0][2]['model'], 'subq-snap-1.3')
        row = {**row, 'ConfigJson': json.dumps({'model': 'subq-savant-latest'})}
        with mock.patch('taskuary.llm.post_retrying', return_value=self._reply({'a': {'noul': 0.2}})) as post:
            decide.ask_card(row, 's', {'a': ('i', 'c')})
        self.assertEqual(post.call_args[0][2]['model'], 'subq-snap-latest')

    def test_its_card_is_seeded_so_a_key_can_be_saved(self):
        from taskuary.store import MemoryStore
        row = MemoryStore().get_connector_by_type('subq')
        self.assertTrue(row)
        self.assertEqual(row['Name'], 'SubQ')

    def test_test_connection_reports_the_probability_and_the_latency(self):
        from taskuary import channels
        from taskuary.store import MemoryStore
        s = MemoryStore()
        cid = s.get_connector_by_type('subq')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'sk-subq', 'Active': 1}, 't')
        with mock.patch('taskuary.llm.post_retrying', return_value=self._reply({'ok': {'noul': 0.91}})) as post:
            with mock.patch('taskuary.llm.test_ai', return_value='Savant answered') as chat:
                out = channels.test_connector(s, cid)
        self.assertTrue(out['ok'], out)
        self.assertIn('Savant answered', out['detail']); chat.assert_called_once()     # ...one press proves both sides of the one key
        self.assertEqual(post.call_args[0][0], 'https://api.subq.ai/v1/systemone')
        self.assertIn('SubQ Snap answered: 0.91 confident, in', out['detail'])
        self.assertRegex(out['detail'], r'in \d+ ms')

    def test_test_connection_reports_the_exact_refusal(self):
        from taskuary import channels
        from taskuary.store import MemoryStore
        s = MemoryStore()
        cid = s.get_connector_by_type('subq')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'sk-subq', 'Active': 1}, 't')
        bad = mock.Mock(status_code=403, text='')
        bad.json.return_value = {'detail': {'error_type': 'model_not_allowed', 'message': 'not on this key'}}
        with mock.patch('taskuary.llm.post_retrying', return_value=bad):
            out = channels.test_connector(s, cid)
        self.assertFalse(out['ok'], out)
        self.assertIn('model_not_allowed', str(out))

    def test_the_judge_picker_offers_both(self):
        from taskuary import aidefaults
        from taskuary.store import MemoryStore
        s = MemoryStore()
        for t in ('typesafe', 'subq'):
            s.save_connector({'ConnectorId': s.get_connector_by_type(t)['ConnectorId'], 'Secret': 'k', 'Active': 1}, 't')
        labels = [o['label'] for o in aidefaults.judge_options(s) if o['kind'] == 'decision']
        self.assertEqual(len(labels), 2, labels)
        self.assertTrue(any('SubQ' in l for l in labels), labels)

    def test_the_picked_card_is_the_one_settings_chose(self):
        """The ranker and the judge read one answer: the decision card picked under Where reports go, else the first with a key."""
        from taskuary.store import MemoryStore
        from taskuary.reports import JUDGE_AI
        s = MemoryStore()
        self.assertIsNone(decide.picked(s))
        ids = {}
        for t in ('typesafe', 'subq'):
            ids[t] = s.get_connector_by_type(t)['ConnectorId']
            s.save_connector({'ConnectorId': ids[t], 'Secret': 'k', 'Active': 1}, 't')
        first = decide.picked(s)['Type']; other = ({'typesafe', 'subq'} - {first}).pop()
        s.set_setting(JUDGE_AI, f"connector:{ids[other]}", 't')
        self.assertEqual(decide.picked(s)['Type'], other)

    def test_a_subq_judge_asks_subq(self):
        from taskuary import reports
        from taskuary.store import MemoryStore
        s = MemoryStore()
        cid = s.get_connector_by_type('subq')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'sk-subq', 'Active': 1}, 't')
        s.set_setting(reports.JUDGE_AI, f'connector:{cid}', 't')
        cfg = {'route': {'alert': {'how': 'ai', 'when': 'any unit is down'}}}
        with mock.patch('taskuary.llm.post_retrying', return_value=self._reply({'alert': {'noul': 0.88}})) as post:
            got = reports.judge_for(s, cfg, None)('one unit down', ['alert'], cfg)
        self.assertEqual(post.call_args[0][0], 'https://api.subq.ai/v1/systemone')
        self.assertEqual(got, {'alert': True})


class TheBenchTests(unittest.TestCase):
    """tools/decide_bench.py: the coordinator compares Jev and SubQ on the owner's machine, key from the environment only."""

    def _bench(self):
        import importlib.util, pathlib
        p = pathlib.Path(__file__).resolve().parents[1] / 'tools' / 'decide_bench.py'
        spec = importlib.util.spec_from_file_location('decide_bench', p)
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        return m

    def test_ten_questions_through_the_one_client_ranked_with_timings(self):
        b = self._bench()
        r = mock.Mock(status_code=200, text='')
        r.json.return_value = {'answers': {f'c{i}': {'noul': p} for i, p in enumerate([0.9, 0.1, 0.2, 0.6, 0.05, 0.01])}}
        with mock.patch('taskuary.llm.post_retrying', return_value=r) as post, \
             mock.patch.dict('os.environ', {'DECIDE_KEY': 'sk-env'}), mock.patch('builtins.print'):
            out = b.main(['subq'])
        self.assertEqual(post.call_count, 10)
        self.assertEqual(post.call_args[0][0], 'https://api.subq.ai/v1/systemone')
        self.assertEqual(post.call_args[0][1]['Authorization'], 'Bearer sk-env')
        self.assertIn('email er', post.call_args[0][2]['state'])
        self.assertEqual([c for c, _p in out['rows'][0][1]][:2], ['Email', 'Erin Blake'])
        self.assertGreaterEqual(out['max'], out['p50'])

    def test_no_key_in_the_environment_stops_before_any_call(self):
        b = self._bench()
        with mock.patch('taskuary.llm.post_retrying') as post, mock.patch.dict('os.environ', {}, clear=True):
            with self.assertRaises(SystemExit):
                b.main(['typesafe'])
        post.assert_not_called()


if __name__ == '__main__':
    unittest.main()
